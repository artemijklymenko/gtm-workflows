"""Read the shared CSVs, validate, quarantine bad rows."""
import csv
import datetime as dt
import os

from .config import PlanError

REQUIRED = {
    "deals.csv": ["deal_id", "account_id", "owner_ae_id", "segment_id", "source", "cohort", "created_date",
                  "amount_eur", "seats", "current_stage", "close_date", "outcome"],
    "accounts.csv": ["account_id", "segment_id", "employees", "owner_ae_id", "is_customer", "field_workers"],
    "customers.csv": ["customer_id", "account_id", "status", "seats_purchased", "arr_current_eur"],
    "reps.csv": ["rep_id", "name", "role", "manager_id", "start_date", "segments_covered", "annual_quota_eur"],
    "segments.csv": ["segment_id", "name"],
}
OUTCOMES = ("won", "lost", "open")


def _read(path, name):
    if not os.path.exists(path):
        raise PlanError("Input file missing: %s (looked in %s)." % (name, os.path.dirname(path)))
    with open(path, newline="") as f:
        rd = csv.DictReader(f)
        cols = rd.fieldnames or []
        rows = list(rd)
    if not cols:
        raise PlanError("Input file is empty: %s." % name)
    miss = [c for c in REQUIRED[name] if c not in cols]
    if miss:
        raise PlanError("Input file %s is missing column(s): %s." % (name, ", ".join(miss)))
    if not rows:
        raise PlanError("Input file has a header but no rows: %s." % name)
    return rows


def _d(s):
    return dt.date.fromisoformat(s)


def _num(s, lo=None, allow_blank=False):
    if (s is None or s == "") and allow_blank:
        return None
    v = float(s)
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError("not finite")
    if lo is not None and v < lo:
        raise ValueError("below %s" % lo)
    return v


def load(data_dir, cfg):
    """Return dict(deals, accounts, customers, reps, segments, quarantine). Raises PlanError on a fatal problem."""
    as_of = cfg["as_of"]
    raw = {n: _read(os.path.join(data_dir, n), n) for n in REQUIRED}
    quarantine = []

    def bad(file, rownum, key, reason):
        quarantine.append({"file": file, "row": rownum, "key": key, "reason": reason})

    segments = [r["segment_id"] for r in raw["segments.csv"]]
    seg_names = {r["segment_id"]: r["name"] for r in raw["segments.csv"]}
    if len(set(segments)) != len(segments):
        raise PlanError("segments.csv holds a duplicate segment_id.")

    reps = []
    seen = set()
    lost_aes = []
    for i, r in enumerate(raw["reps.csv"], start=2):
        try:
            if r["rep_id"] in seen:
                raise ValueError("duplicate rep_id")
            segs = [s for s in r["segments_covered"].split(";") if s]
            for s in segs:
                if s not in seg_names:
                    raise ValueError("unknown segment %s" % s)
            if r["role"] == "Account Executive" and not segs:
                raise ValueError("AE with no segments")
            q = _num(r["annual_quota_eur"], 0, allow_blank=True)
            reps.append({"rep_id": r["rep_id"], "name": r["name"], "role": r["role"], "manager_id": r["manager_id"],
                         "start_date": _d(r["start_date"]), "segments": segs, "quota": q})
            seen.add(r["rep_id"])
        except ValueError as e:
            bad("reps.csv", i, r.get("rep_id", ""), str(e))
            if r.get("role") == "Account Executive":
                lost_aes.append("%s (row %d: %s)" % (r.get("rep_id", ""), i, e))
    if lost_aes:
        raise PlanError("reps.csv: an Account Executive row cannot be used, so the plan would leave that AE out: %s. "
                        "Fix the row and run again." % "; ".join(lost_aes))
    aes = {r["rep_id"]: r for r in reps if r["role"] == "Account Executive"}
    if not aes:
        raise PlanError("reps.csv holds no usable Account Executive rows.")

    accounts = {}
    for i, r in enumerate(raw["accounts.csv"], start=2):
        try:
            if r["account_id"] in accounts:
                raise ValueError("duplicate account_id")
            if r["segment_id"] not in seg_names:
                raise ValueError("unknown segment %s" % r["segment_id"])
            if r["owner_ae_id"] not in aes:
                raise ValueError("owner %s is not a known AE" % r["owner_ae_id"])
            if r["is_customer"] not in ("true", "false"):
                raise ValueError("is_customer must be true or false")
            accounts[r["account_id"]] = {
                "account_id": r["account_id"], "segment": r["segment_id"], "owner": r["owner_ae_id"],
                "is_customer": r["is_customer"] == "true", "field_workers": _num(r["field_workers"], 0),
                "employees": _num(r["employees"], 0), "country": r.get("country", "")}
        except ValueError as e:
            bad("accounts.csv", i, r.get("account_id", ""), str(e))

    customers = {}
    for i, r in enumerate(raw["customers.csv"], start=2):
        try:
            if r["account_id"] in customers:
                raise ValueError("duplicate account in customers")
            if r["account_id"] not in accounts:
                raise ValueError("account not in accounts.csv")
            if r["status"] not in ("active", "churned", "downgraded"):
                raise ValueError("unknown status %s" % r["status"])
            customers[r["account_id"]] = {"status": r["status"], "seats": _num(r["seats_purchased"], 0),
                                          "arr": _num(r["arr_current_eur"], 0)}
        except ValueError as e:
            bad("customers.csv", i, r.get("customer_id", ""), str(e))

    deals = []
    seen = set()
    for i, r in enumerate(raw["deals.csv"], start=2):
        key = r.get("deal_id", "")
        try:
            if key in seen:
                raise ValueError("duplicate deal_id")
            if r["segment_id"] not in seg_names:
                raise ValueError("unknown segment %s" % r["segment_id"])
            if r["account_id"] not in accounts:
                raise ValueError("account %s not in accounts.csv" % r["account_id"])
            if r["outcome"] not in OUTCOMES:
                raise ValueError("unknown outcome %s" % r["outcome"])
            if r["cohort"] not in ("in_window", "pre_window", "legacy_customer"):
                raise ValueError("unknown cohort %s" % r["cohort"])
            amount = _num(r["amount_eur"])
            if amount <= 0:
                raise ValueError("amount must be above 0")
            if amount > cfg["baseline"]["max_deal_amount"]:
                raise ValueError("amount above the ceiling of %d in config.yaml" % cfg["baseline"]["max_deal_amount"])
            seats = _num(r["seats"], 0)
            created = _d(r["created_date"])
            closed = _d(r["close_date"]) if r["close_date"] else None
            if created > as_of:
                raise ValueError("created after the as-of date")
            if r["outcome"] != "open":
                if closed is None:
                    raise ValueError("closed deal without a close date")
                if closed > as_of:
                    raise ValueError("close date after the as-of date")
                if closed < created:
                    raise ValueError("close date before creation")
            deals.append({"deal_id": key, "account_id": r["account_id"], "owner": r["owner_ae_id"],
                          "segment": r["segment_id"], "source": r["source"], "cohort": r["cohort"],
                          "created": created, "closed": closed, "amount": amount, "seats": seats,
                          "stage": r["current_stage"], "outcome": r["outcome"]})
            seen.add(key)
        except (ValueError, KeyError) as e:
            bad("deals.csv", i, key, str(e))
    if not deals:
        raise PlanError("No usable deal rows remain after validation (see the quarantine list).")
    return {"deals": deals, "accounts": accounts, "customers": customers, "reps": reps, "aes": aes,
            "segments": segments, "segment_names": seg_names, "quarantine": quarantine}
