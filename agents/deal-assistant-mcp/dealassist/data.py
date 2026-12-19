"""Reads the shared CSV files, read only, and the generated notes. Bad rows are quarantined with a reason.

Nothing here writes to the shared data. Changes made through the approval flow live in the overlay file (see overlay.py).
"""
import csv
from datetime import date
from pathlib import Path

MAX_AMOUNT_EUR = 1_000_000_000

REQUIRED = {
    "reps.csv": ["rep_id", "name", "role", "manager_id", "annual_quota_eur"],
    "segments.csv": ["segment_id", "name"],
    "accounts.csv": ["account_id", "name", "segment_id", "owner_ae_id", "is_customer", "employees", "country", "industry"],
    "deals.csv": ["deal_id", "account_id", "owner_ae_id", "segment_id", "current_stage", "forecast_category", "close_date",
                  "amount_eur", "outcome", "created_date"],
    "customers.csv": ["customer_id", "account_id", "segment_id", "status", "renewal_date", "arr_current_eur", "csm_id"],
    "deal_snapshots_weekly.csv": ["snapshot_date", "deal_id", "stage", "amount_eur", "expected_close_date", "forecast_category"],
    "deal_stage_history.csv": ["deal_id", "change_seq", "from_stage", "to_stage", "changed_at", "amount_eur"],
    "customer_health_inputs_monthly.csv": ["customer_id", "month", "seats_purchased", "active_seats", "weekly_usage_trend_pct",
                                           "invoice_days_late_90d", "survey_score"],
}
NOTES_COLUMNS = ["note_id", "deal_id", "note_date", "author_id", "text"]


class DataError(Exception):
    """A required file or column is missing. The message names it."""


def _date(value):
    return date.fromisoformat(str(value).strip()[:10])


def _read(path, columns):
    path = Path(path)
    if not path.is_file():
        raise DataError(f"data file not found: {path.name}")
    try:
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            missing = [c for c in columns if c not in (reader.fieldnames or [])]
            if missing:
                raise DataError(f"{path.name} is missing columns: {', '.join(missing)}")
            return [(i, row) for i, row in enumerate(reader, start=2)]
    except UnicodeDecodeError:
        raise DataError(f"{path.name} is not valid UTF-8")


class Dataset:
    """Parsed, validated tables. Built once per process and shared. Never mutated after build."""

    def __init__(self, data_dir, notes_path=None):
        self.data_dir = Path(data_dir)
        self.quarantine = []
        self.notes_missing = False
        self._build(notes_path)

    def _bad(self, file, line, reason, row=None):
        key = next(iter(row.values()), "") if row else ""
        self.quarantine.append({"file": file, "line": line, "reason": reason, "key": key})

    # ---- build ------------------------------------------------------------------------------------------------

    def _build(self, notes_path):
        raw = {name: _read(self.data_dir / name, cols) for name, cols in REQUIRED.items()}
        self.reps = {}
        for line, r in raw["reps.csv"]:
            if not r["rep_id"].strip():
                self._bad("reps.csv", line, "missing rep_id", r)
                continue
            quota = None
            if r["annual_quota_eur"].strip():
                try:
                    quota = float(r["annual_quota_eur"])
                except ValueError:
                    self._bad("reps.csv", line, "annual_quota_eur is not a number", r)
                    continue
            self.reps[r["rep_id"]] = {"rep_id": r["rep_id"], "name": r["name"], "role": r["role"], "manager_id": r["manager_id"] or None,
                                      "annual_quota_eur": quota}
        self.segments = {r["segment_id"]: r["name"] for _, r in raw["segments.csv"] if r["segment_id"].strip()}
        self.accounts = {}
        for line, r in raw["accounts.csv"]:
            if not r["account_id"].strip():
                self._bad("accounts.csv", line, "missing account_id", r)
            elif r["account_id"] in self.accounts:
                self._bad("accounts.csv", line, "duplicate account_id", r)
            else:
                self.accounts[r["account_id"]] = dict(r, is_customer=r["is_customer"].strip().lower() == "true")
        self.deals = {}
        for line, r in raw["deals.csv"]:
            if not r["deal_id"].strip():
                self._bad("deals.csv", line, "missing deal_id", r)
                continue
            if r["deal_id"] in self.deals:
                self._bad("deals.csv", line, "duplicate deal_id, first row kept", r)
                continue
            try:
                row = dict(r)
                row["amount_eur"] = int(round(float(r["amount_eur"])))
                row["close_date"] = _date(r["close_date"]).isoformat()
                row["created_date"] = _date(r["created_date"]).isoformat()
                if row["amount_eur"] < 0:
                    raise ValueError("amount below zero")
                if row["amount_eur"] > MAX_AMOUNT_EUR:
                    raise ValueError("amount above one billion")
                row["seats"] = int(float(r["seats"])) if r.get("seats", "").strip() else None
                row["discount_pct"] = float(r["discount_pct"]) if r.get("discount_pct", "").strip() else None
            except (ValueError, TypeError, OverflowError) as e:
                self._bad("deals.csv", line, f"bad value: {e}", r)
                continue
            self.deals[r["deal_id"]] = row
        self.customers = {}
        for line, r in raw["customers.csv"]:
            try:
                if not r["customer_id"].strip():
                    raise ValueError("missing customer_id")
                if r["customer_id"] in self.customers:
                    raise ValueError("duplicate customer_id")
                row = dict(r)
                row["renewal_date"] = _date(r["renewal_date"]).isoformat()
                row["arr_current_eur"] = int(round(float(r["arr_current_eur"])))
                self.customers[r["customer_id"]] = row
            except (ValueError, TypeError, OverflowError) as e:
                self._bad("customers.csv", line, f"bad value: {e}", r)
        self.snapshots = {}
        for line, r in raw["deal_snapshots_weekly.csv"]:
            try:
                self.snapshots.setdefault(r["deal_id"], []).append(
                    {"date": _date(r["snapshot_date"]).isoformat(), "stage": r["stage"], "amount_eur": int(round(float(r["amount_eur"]))),
                     "close_date": _date(r["expected_close_date"]).isoformat(), "forecast_category": r["forecast_category"]})
            except (ValueError, TypeError, OverflowError) as e:
                self._bad("deal_snapshots_weekly.csv", line, f"bad value: {e}", r)
        for rows in self.snapshots.values():
            rows.sort(key=lambda x: x["date"])
        self.snapshot_dates = sorted({s["date"] for rows in self.snapshots.values() for s in rows})
        self.history = {}
        for line, r in raw["deal_stage_history.csv"]:
            try:
                self.history.setdefault(r["deal_id"], []).append(
                    {"seq": int(r["change_seq"]), "from": r["from_stage"] or None, "to": r["to_stage"], "date": _date(r["changed_at"]).isoformat(),
                     "amount_eur": int(round(float(r["amount_eur"])))})
            except (ValueError, TypeError, OverflowError) as e:
                self._bad("deal_stage_history.csv", line, f"bad value: {e}", r)
        for rows in self.history.values():
            rows.sort(key=lambda x: x["seq"])
        self.health = {}                                   # latest month per customer
        for line, r in raw["customer_health_inputs_monthly.csv"]:
            try:
                row = {"month": _date(r["month"]).isoformat(), "seats_purchased": int(float(r["seats_purchased"])),
                       "active_seats": int(float(r["active_seats"])), "usage_trend_pct": float(r["weekly_usage_trend_pct"]),
                       "invoice_days_late": float(r["invoice_days_late_90d"]),
                       "survey_score": float(r["survey_score"]) if r["survey_score"].strip() else None}
            except (ValueError, TypeError, OverflowError) as e:
                self._bad("customer_health_inputs_monthly.csv", line, f"bad value: {e}", r)
                continue
            cur = self.health.get(r["customer_id"])
            if cur is None or row["month"] > cur["month"]:
                self.health[r["customer_id"]] = row
        self.notes = {}
        if notes_path is not None:
            if not Path(notes_path).is_file():
                self.notes_missing = True
            else:
                for line, r in _read(notes_path, NOTES_COLUMNS):
                    try:
                        self.notes.setdefault(r["deal_id"], []).append(
                            {"note_id": r["note_id"], "date": _date(r["note_date"]).isoformat(), "author_id": r["author_id"], "text": r["text"]})
                    except (ValueError, TypeError, OverflowError) as e:
                        self._bad(Path(notes_path).name, line, f"bad value: {e}", r)
        for rows in self.notes.values():
            rows.sort(key=lambda x: (x["date"], x["note_id"]))

    # ---- helpers ----------------------------------------------------------------------------------------------

    def manager_of(self, rep_id):
        rep = self.reps.get(rep_id)
        return rep["manager_id"] if rep else None

    def rep_name(self, rep_id):
        rep = self.reps.get(rep_id)
        return rep["name"] if rep else "unknown"

    def pushes(self, deal_id, min_days):
        """Weekly snapshots where the expected close date moved later by at least min_days. Oldest first."""
        out, rows = [], self.snapshots.get(deal_id, [])
        for prev, cur in zip(rows, rows[1:]):
            days = (date.fromisoformat(cur["close_date"]) - date.fromisoformat(prev["close_date"])).days
            if days >= min_days:
                out.append({"snapshot_date": cur["date"], "from": prev["close_date"], "to": cur["close_date"], "days": days})
        return out

    def notes_for(self, deal_id):
        return self.notes.get(deal_id, [])

    def summary_counts(self):
        return {"deals": len(self.deals), "accounts": len(self.accounts), "customers": len(self.customers), "quarantined_rows": len(self.quarantine)}


_CACHE = {}


def load_dataset(data_dir, notes_path=None):
    """Build once per (folder, notes file, modification times). The result is read only, so tests and evals share it."""
    data_dir = Path(data_dir)
    stamp = tuple(sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in data_dir.glob("*.csv"))) if data_dir.is_dir() else ()
    nstamp = (str(notes_path), Path(notes_path).stat().st_mtime_ns) if notes_path and Path(notes_path).is_file() else (str(notes_path), None)
    key = (str(data_dir.resolve()), stamp, nstamp)
    if key not in _CACHE:
        _CACHE.clear()
        _CACHE[key] = Dataset(data_dir, notes_path)
    return _CACHE[key]
