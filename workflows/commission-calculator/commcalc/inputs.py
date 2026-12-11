"""Read every input, validate it, and build the context the calculation runs on."""
from decimal import InvalidOperation

from .common import InputError, dec, month_of, parse_date, read_csv
from .crediting import DEAL_FIELDS, clean_deals, exc, load_reps
from .engine import Ctx
from .plan import load_plan

CHANGE_TYPES = ("amount_corrected", "reassigned", "churned")
OPTIONAL = ["extra_reps.csv", "extra_deals.csv", "extra_stage_history.csv", "post_close_changes.csv", "disputes.csv", "large_deal_approvals.csv"]


def _optional(inputs_dir, name, exceptions, required=()):
    try:
        rows = read_csv(inputs_dir / name, required=required, optional=True)
    except InputError as e:
        exceptions.append(exc("input", "warning", name, "", f"{e} The file is ignored."))
        return []
    if rows is None:
        exceptions.append(exc("input", "warning", name, "", "optional input file is missing, run continues without it"))
        return []
    return rows


def build_context(cfg, plan_edit=None, deal_edit=None):
    """plan_edit and deal_edit are hooks for what-if runs only: the pipeline never passes them."""
    build = cfg["_build"]
    data = cfg["_root"] / cfg["data_dir"]
    inputs = build / cfg["inputs_dir"]
    plan = load_plan(build)
    if plan_edit:
        plan_edit(plan)
    exceptions = []
    reps_rows = read_csv(data / "reps.csv", required=["rep_id", "role", "annual_quota_eur", "manager_id"])
    deal_rows = read_csv(data / "deals.csv", required=["deal_id", "owner_ae_id", "close_date", "amount_eur", "outcome", "source"])
    cust_rows = read_csv(data / "customers.csv", required=["account_id", "status", "churn_or_downgrade_date"])
    hist_rows = read_csv(data / "deal_stage_history.csv", required=["deal_id", "to_stage", "changed_at"])
    extra_reps = _optional(inputs, "extra_reps.csv", exceptions, ["rep_id"])
    extra_deals = _optional(inputs, "extra_deals.csv", exceptions, ["deal_id"])
    extra_hist = _optional(inputs, "extra_stage_history.csv", exceptions, ["deal_id", "to_stage", "changed_at"])
    change_rows = _optional(inputs, "post_close_changes.csv", exceptions, ["change_id", "recorded_date", "deal_id", "change_type", "new_value"])
    dispute_rows = _optional(inputs, "disputes.csv", exceptions, ["dispute_id", "rep_id", "filed_date"])
    approval_rows = _optional(inputs, "large_deal_approvals.csv", exceptions, ["deal_id", "approved_date", "approver_role"])

    reps = load_reps(reps_rows, extra_reps, exceptions)
    raw = [("deals.csv", r) for r in deal_rows] + [("extra_deals.csv", r) for r in extra_deals]
    raw_first = {}
    for _, r in raw:
        raw_first.setdefault((r.get("deal_id") or "").strip(), r)
    changes_same, changes_post, churn_extra = _validate_changes(change_rows, raw_first, reps, cfg, exceptions)
    deals = clean_deals(raw, plan, reps, cfg, exceptions, changes_same)
    if deal_edit:
        deals = [deal_edit(d) for d in deals]
    ids = {d.deal_id for d in deals}
    kept = []
    for ch in changes_post:
        if ch["deal_id"] not in ids:
            exceptions.append(exc("change", "quarantine", "post_close_changes.csv", ch["change_id"], f"deal {ch['deal_id']} is not a paid deal, change not applied"))
        else:
            kept.append(ch)
    churn = []
    for c in cust_rows:
        if (c.get("status") or "").strip() != "churned":
            continue
        try:
            d = parse_date(c["churn_or_downgrade_date"])
        except ValueError:
            exceptions.append(exc("customer", "warning", "customers.csv", c.get("customer_id", ""), "churned customer without a valid churn date, no clawback possible"))
            continue
        churn.append({"account_id": c["account_id"].strip(), "churn_date": d, "known_date": d, "source": "customers.csv"})
    for c in churn_extra:
        if c["account_id"]:
            churn.append(c)
    qualified = _qualified(hist_rows + extra_hist, raw_first, reps, cfg, exceptions)
    approvals = _approvals(approval_rows, cfg, exceptions)
    ctx = Ctx(cfg, plan, reps, deals, qualified, churn, kept, dispute_rows, approvals, set(raw_first))
    ctx.exceptions = exceptions
    return ctx


def _validate_changes(rows, raw_first, reps, cfg, exceptions):
    same, post, churn = {}, [], []
    seen = set()
    for r in rows:
        cid = (r.get("change_id") or "").strip()

        def bad(reason, cid=cid):
            exceptions.append(exc("change", "quarantine", "post_close_changes.csv", cid, reason))

        if not cid or cid in seen:
            bad("change_id is blank or repeated")
            continue
        seen.add(cid)
        try:
            rec = parse_date(r["recorded_date"])
        except ValueError:
            bad("recorded_date is not a valid date")
            continue
        if rec > cfg["as_of"]:
            exceptions.append(exc("change", "warning", "post_close_changes.csv", cid, f"recorded {rec} is after the as-of date, ignored"))
            continue
        ctype = (r.get("change_type") or "").strip()
        did = (r.get("deal_id") or "").strip()
        row = raw_first.get(did)
        if ctype not in CHANGE_TYPES:
            bad(f"change_type '{ctype}' is not one of {', '.join(CHANGE_TYPES)}")
            continue
        if row is None:
            bad(f"deal {did} does not exist")
            continue
        val = (r.get("new_value") or "").strip()
        if ctype == "amount_corrected":
            try:
                if not dec(val).is_finite() or dec(val) <= 0:
                    raise InvalidOperation
            except InvalidOperation:
                bad(f"new amount '{val}' is not a positive number")
                continue
        elif ctype == "reassigned":
            if val not in reps or reps[val].role != "Account Executive":
                bad(f"new owner '{val}' is not a known Account Executive")
                continue
            if val == (row.get("owner_ae_id") or "").strip():
                bad("new owner is the current owner")
                continue
        else:
            try:
                cdate = parse_date(val)
            except ValueError:
                bad(f"churn date '{val}' is not a valid date")
                continue
            churn.append({"account_id": (row.get("account_id") or "").strip(), "churn_date": cdate, "known_date": rec, "source": f"change {cid}"})
            continue
        try:
            close_month = month_of(parse_date(row["close_date"]))
        except (ValueError, KeyError):
            bad("the deal has no valid close date")
            continue
        change = {"change_id": cid, "recorded": rec, "deal_id": did, "change_type": ctype, "new_value": val, "note": r.get("note", "")}
        if month_of(rec) <= close_month:
            same.setdefault(did, []).append(change)
        elif month_of(rec) < cfg["first_statement_month"]:
            bad("recorded before the first statement month")
        else:
            post.append(change)
    for k in same:
        same[k].sort(key=lambda c: (c["recorded"], c["change_id"]))
    return same, post, churn


def _qualified(hist, raw_first, reps, cfg, exceptions):
    first = {}
    for h in hist:
        if (h.get("to_stage") or "").strip() != "Qualified":
            continue
        did = (h.get("deal_id") or "").strip()
        try:
            when = parse_date((h.get("changed_at") or "")[:10])
        except ValueError:
            exceptions.append(exc("stage_history", "quarantine", "deal_stage_history.csv", did, "Qualified row with an invalid timestamp"))
            continue
        if did not in first or when < first[did]:
            first[did] = when
    out = []
    for did in sorted(first):
        row = raw_first.get(did)
        if row is None or (row.get("source") or "").strip() != "outbound_sdr":
            continue
        when = first[did]
        if month_of(when) < cfg["first_statement_month"] or when > cfg["as_of"]:
            continue
        sid = (row.get("sourced_by_sdr_id") or "").strip()
        if not sid or sid not in reps or reps[sid].role != "SDR":
            exceptions.append(exc("deal", "warning", "deal_stage_history.csv", did, "reached Qualified but has no valid SDR: no Qualified payment"))
            continue
        out.append({"deal_id": did, "sdr_id": sid, "date": when, "account_id": (row.get("account_id") or "").strip()})
    return out


def _approvals(rows, cfg, exceptions):
    out = {}
    for r in rows:
        did = (r.get("deal_id") or "").strip()
        if (r.get("approver_role") or "").strip() not in cfg["approver_roles"]:
            exceptions.append(exc("approval", "warning", "large_deal_approvals.csv", did, f"approval by '{r.get('approver_role')}' is not an approver role, ignored"))
            continue
        try:
            d = parse_date(r["approved_date"])
        except ValueError:
            exceptions.append(exc("approval", "warning", "large_deal_approvals.csv", did, "approval date is not a valid date, ignored"))
            continue
        if d > cfg["as_of"]:
            continue
        if did not in out or d < out[did]:
            out[did] = d
    return out
