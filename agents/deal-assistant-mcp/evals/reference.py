"""A second, separately written implementation of the numbers the tools return. Used only to write and check eval labels.

It reads the shared CSV files directly with the csv module and imports nothing from the build. If this file and the tools
disagree, one of them is wrong, and the label tests say which cases are affected.
"""
import csv
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

DATA = None
for _p in Path(__file__).resolve().parents:
    if (_p / "data" / "out" / "accounts.csv").is_file():
        DATA = _p / "data" / "out"
        break
AS_OF = date(2026, 11, 30)
SNAP = "2026-11-23"
WEIGHTS = {"Commit": 0.8, "Best Case": 0.3, "Pipeline": 0.05}


@lru_cache(maxsize=None)
def table(name):
    with open(DATA / f"{name}.csv", newline="") as f:
        return tuple(csv.DictReader(f))


def reps():
    return {r["rep_id"]: r for r in table("reps")}


def owners(caller):
    """The owner ids whose deals the caller may see."""
    role = reps().get(caller, {}).get("role")
    aes = {r for r, v in reps().items() if v["role"] == "Account Executive"}
    if role in ("VP Sales", "RevOps Lead", "Head of Finance"):
        return aes
    if role == "Account Executive":
        return {caller}
    if role == "Sales Manager":
        return {r for r in aes if reps()[r]["manager_id"] == caller}
    return set()


def deals(caller=None, status=None, stage=None, category=None, segment=None, owner=None, min_amount=None, date_from=None, date_to=None, name=None):
    vis = owners(caller) if caller else None
    acct = {a["account_id"]: a["name"] for a in table("accounts")}
    out = []
    for d in table("deals"):
        if vis is not None and d["owner_ae_id"] not in vis:
            continue
        if owner and d["owner_ae_id"] != owner:
            continue
        if status and d["outcome"] != status:
            continue
        if stage and d["current_stage"] != stage:
            continue
        if category and d["forecast_category"] != category:
            continue
        if segment and d["segment_id"] != segment:
            continue
        if min_amount is not None and int(float(d["amount_eur"])) < min_amount:
            continue
        if date_from and d["close_date"] < date_from:
            continue
        if date_to and d["close_date"] > date_to:
            continue
        if name and name.lower() not in acct.get(d["account_id"], "").lower():
            continue
        out.append(d)
    return out


def amount(d):
    return int(float(d["amount_eur"]))


def count_amount(**kw):
    ds = deals(**kw)
    return {"count": len(ds), "amount": sum(amount(d) for d in ds)}


def biggest_open(caller, **kw):
    ds = sorted(deals(caller, status="open", **kw), key=lambda d: (-amount(d), d["deal_id"]))
    return ds[0] if ds else None


def quarter_bounds(q):
    y, n = int(q[:4]), int(q[-1])
    start = date(y, 3 * n - 2, 1)
    end = date(y + (n == 4), 1 if n == 4 else 3 * n + 1, 1) - timedelta(days=1)
    return start.isoformat(), end.isoformat()


def quarter(caller, q, owner=None):
    a, b = quarter_bounds(q)
    own = owner and {owner} or owners(caller)
    mine = [d for d in deals(caller) if d["owner_ae_id"] in own and a <= d["close_date"] <= b]
    op = [d for d in mine if d["outcome"] == "open"]
    won = sum(amount(d) for d in mine if d["outcome"] == "won")
    quota = sum(float(reps()[o]["annual_quota_eur"]) for o in own) / 4
    return {"open_deals": len(op), "open_amount": sum(amount(d) for d in op),
            "weighted": round(sum(amount(d) * WEIGHTS.get(d["forecast_category"], 0) for d in op)), "won": won,
            "quota": round(quota), "attainment_pct": round(100 * won / quota, 1), "gap": max(round(quota) - won, 0)}


@lru_cache(maxsize=None)
def snapshots():
    out = {}
    for r in table("deal_snapshots_weekly"):
        out.setdefault(r["deal_id"], []).append(r)
    for v in out.values():
        v.sort(key=lambda r: r["snapshot_date"])
    return out


def push_count(deal_id):
    rows = snapshots().get(deal_id, [])
    n = 0
    for a, b in zip(rows, rows[1:]):
        if (date.fromisoformat(b["expected_close_date"]) - date.fromisoformat(a["expected_close_date"])).days >= 7:
            n += 1
    return n


def days_in_stage(deal_id):
    last = None
    for r in table("deal_stage_history"):
        if r["deal_id"] == deal_id:
            last = r if last is None or int(r["change_seq"]) > int(last["change_seq"]) else last
    return (AS_OF - date.fromisoformat(last["changed_at"][:10])).days


@lru_cache(maxsize=None)
def _days_table():
    last = {}
    for r in table("deal_stage_history"):
        cur = last.get(r["deal_id"])
        if cur is None or int(r["change_seq"]) > int(cur["change_seq"]):
            last[r["deal_id"]] = r
    return {k: (AS_OF - date.fromisoformat(v["changed_at"][:10])).days for k, v in last.items()}


def attention(caller, stalled_days=45):
    """Counts and ids per rule for the open deals the caller may see."""
    past, pushed, stalled = [], [], []
    for d in deals(caller, status="open"):
        if d["close_date"] < AS_OF.isoformat():
            past.append(d["deal_id"])
        if push_count(d["deal_id"]) >= 2:
            pushed.append(d["deal_id"])
        if _days_table().get(d["deal_id"], 0) >= stalled_days:
            stalled.append(d["deal_id"])
    any_ids = set(past) | set(pushed) | set(stalled)
    amt = sum(amount(d) for d in deals(caller, status="open") if d["deal_id"] in any_ids)
    return {"past_close_date": len(past), "pushed_repeatedly": len(pushed), "stalled": len(stalled), "total": len(any_ids), "amount": amt, "ids": any_ids,
            "past_ids": set(past), "pushed_ids": set(pushed), "stalled_ids": set(stalled)}


def visible_accounts(caller):
    vis = owners(caller)
    ids = {d["account_id"] for d in table("deals") if d["owner_ae_id"] in vis} | {a["account_id"] for a in table("accounts") if a["owner_ae_id"] in vis}
    if reps().get(caller, {}).get("role") == "Customer Success Manager":
        ids = {c["account_id"] for c in table("customers") if c["csm_id"] == caller}
    return ids


def visible_customers(caller):
    if reps().get(caller, {}).get("role") == "Customer Success Manager":
        return {c["customer_id"] for c in table("customers") if c["csm_id"] == caller}
    acc = visible_accounts(caller)
    return {c["customer_id"] for c in table("customers") if c["account_id"] in acc}


@lru_cache(maxsize=None)
def _health():
    latest = {}
    for r in table("customer_health_inputs_monthly"):
        cur = latest.get(r["customer_id"])
        if cur is None or r["month"] > cur["month"]:
            latest[r["customer_id"]] = r
    return latest


def risk_level(customer):
    if customer["status"] == "churned":
        return None
    h = _health()[customer["customer_id"]]
    flags = 0
    flags += int(float(h["active_seats"]) / float(h["seats_purchased"]) < 0.70)
    flags += int(float(h["weekly_usage_trend_pct"]) <= -10.0)
    flags += int(float(h["invoice_days_late_90d"]) >= 15)
    flags += int(h["survey_score"] != "" and float(h["survey_score"]) <= 6)
    return "high" if flags >= 2 else "medium" if flags == 1 else "low"


def renewals(caller, date_from="2026-11-30", date_to="2027-02-28", status=None):
    vis = visible_customers(caller)
    rows = [c for c in table("customers") if c["customer_id"] in vis and date_from <= c["renewal_date"] <= date_to and (not status or c["status"] == status)]
    levels = [risk_level(c) for c in rows]
    return {"count": len(rows), "arr": sum(int(float(c["arr_current_eur"])) for c in rows), "high": levels.count("high"), "medium": levels.count("medium"),
            "low": levels.count("low"), "ids": {c["customer_id"] for c in rows}}


def changes(caller):
    """Counts of deals that differ from the 2026-11-23 snapshot, by kind."""
    snap = {r["deal_id"]: r for r in table("deal_snapshots_weekly") if r["snapshot_date"] == SNAP}
    kinds = {}
    changed = set()
    net = 0
    for d in deals(caller):
        s = snap.get(d["deal_id"])
        found = []
        if s is None:
            if d["created_date"] > SNAP:
                found.append("new")
        elif d["outcome"] != "open":
            found.append("closed_won" if d["outcome"] == "won" else "closed_lost")
        else:
            diff = (date.fromisoformat(d["close_date"]) - date.fromisoformat(s["expected_close_date"])).days
            if diff >= 7:
                found.append("pushed")
            elif diff < 0:
                found.append("pulled_in")
            elif diff > 0:
                found.append("close_date_moved")
            if amount(d) != int(float(s["amount_eur"])):
                found.append("amount_changed")
                net += amount(d) - int(float(s["amount_eur"]))
            if d["current_stage"] != s["stage"]:
                found.append("stage_changed")
            if d["forecast_category"] != s["forecast_category"]:
                found.append("category_changed")
        for k in found:
            kinds[k] = kinds.get(k, 0) + 1
        if found:
            changed.add(d["deal_id"])
    return {"deals": len(changed), "kinds": kinds, "net": net, "ids": changed}


def visible_ids(caller):
    """Every deal, account and customer id the caller may see (the leak check uses this)."""
    return {"deals": {d["deal_id"] for d in deals(caller)}, "accounts": visible_accounts(caller), "customers": visible_customers(caller)}
