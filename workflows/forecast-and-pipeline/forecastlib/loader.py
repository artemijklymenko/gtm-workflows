"""Load the CSV files into plain dicts, with dates parsed.

Data shape (all plain Python):
  deals:     {deal_id: {...}}  one dict per deal, see load_deals
  history:   {deal_id: [(timestamp, from_stage, to_stage, amount), ...]} sorted by time
  snapshots: {date: {deal_id: {"stage", "amount", "expected_close", "category"}}}
"""
import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta


@dataclass
class Data:
    """Everything the analysis reads."""
    reps: dict
    segments: dict
    deals: dict
    history: dict
    snapshots: dict
    current_date: date = None            # date of the extra snapshot built from deals.csv, if any
    snapshot_dates: list = field(default_factory=list)


def _rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _date(text):
    return date.fromisoformat(text) if text else None


def load_reps(folder):
    """Reps keyed by rep_id. annual_quota_eur is an int or None."""
    reps = {}
    for r in _rows(f"{folder}/reps.csv"):
        r["annual_quota_eur"] = int(r["annual_quota_eur"]) if r["annual_quota_eur"] else None
        reps[r["rep_id"]] = r
    return reps


def load_segments(folder):
    """Segments keyed by segment_id."""
    return {r["segment_id"]: r for r in _rows(f"{folder}/segments.csv")}


def load_history(folder):
    """Stage history per deal, sorted by change_seq."""
    out = {}
    for r in sorted(_rows(f"{folder}/deal_stage_history.csv"),
                    key=lambda r: (r["deal_id"], int(r["change_seq"]))):
        out.setdefault(r["deal_id"], []).append(
            (datetime.fromisoformat(r["changed_at"]), r["from_stage"] or None,
             r["to_stage"], int(r["amount_eur"])))
    return out


def load_deals(folder, segments, history):
    """Deals with parsed dates, size band and the closing timestamp from the history."""
    deals = {}
    for r in _rows(f"{folder}/deals.csv"):
        last = history[r["deal_id"]][-1]
        closed = r["outcome"] in ("won", "lost")
        deals[r["deal_id"]] = {
            "deal_id": r["deal_id"], "owner": r["owner_ae_id"], "segment": r["segment_id"],
            "size_band": segments[r["segment_id"]]["size_band"], "source": r["source"],
            "cohort": r["cohort"], "created": _date(r["created_date"]),
            "amount": int(r["amount_eur"]), "stage": r["current_stage"],
            "category": r["forecast_category"], "close_date": _date(r["close_date"]),
            "outcome": r["outcome"], "closed_ts": last[0] if closed else None,
        }
    return deals


def load_snapshots(folder):
    """Weekly snapshots: {date: {deal_id: row}}."""
    snaps = {}
    for r in _rows(f"{folder}/deal_snapshots_weekly.csv"):
        snaps.setdefault(_date(r["snapshot_date"]), {})[r["deal_id"]] = {
            "stage": r["stage"], "amount": int(r["amount_eur"]),
            "expected_close": _date(r["expected_close_date"]), "category": r["forecast_category"]}
    return snaps


def add_current_snapshot(data, current_date):
    """Add a snapshot for `current_date` built from the open deals in deals.csv."""
    data.snapshots[current_date] = {
        d["deal_id"]: {"stage": d["stage"], "amount": d["amount"],
                       "expected_close": d["close_date"], "category": d["category"]}
        for d in data.deals.values() if d["outcome"] == "open"}
    data.current_date = current_date
    data.snapshot_dates = sorted(data.snapshots)
    return data


def load_data(folder, current_date=None):
    """Load every table. If current_date is given, add the snapshot built from deals.csv."""
    segments = load_segments(folder)
    history = load_history(folder)
    data = Data(load_reps(folder), segments, load_deals(folder, segments, history), history,
                load_snapshots(folder))
    data.snapshot_dates = sorted(data.snapshots)
    if current_date:
        add_current_snapshot(data, current_date)
    return data


def cutoff_ts(data, snapshot_date):
    """The moment a snapshot 'sees' up to. Mondays are taken at 00:00. The current-state
    snapshot built from deals.csv is taken at the end of its day."""
    base = datetime.combine(snapshot_date, datetime.min.time())
    return base + timedelta(days=1) if snapshot_date == data.current_date else base


def previous_snapshot(data, snapshot_date):
    """The latest snapshot dated before `snapshot_date`, or None. Skips a week that is missing from the input."""
    earlier = [d for d in data.snapshot_dates if d < snapshot_date]
    return earlier[-1] if earlier else None
