"""Tiny hand-made fixtures. Each test builds only the rows it needs."""
from datetime import date, datetime

from forecastlib.loader import Data


def deal(deal_id, owner="R04", amount=1000, outcome="open", closed_ts=None, size_band="Mid-Market",
         source="inbound", cohort="in_window", stage="Proposal", category="Commit", close_date=None,
         segment="LOG_MM", created=date(2026, 1, 1)):
    """One deal dict in the loader's shape."""
    return {"deal_id": deal_id, "owner": owner, "segment": segment, "size_band": size_band,
            "source": source, "cohort": cohort, "created": created, "amount": amount,
            "stage": stage, "category": category, "close_date": close_date, "outcome": outcome,
            "closed_ts": closed_ts}


def snap_row(stage="Proposal", amount=1000, expected=None, category="Commit"):
    """One snapshot row."""
    return {"stage": stage, "amount": amount, "expected_close": expected, "category": category}


def make_data(deals=None, history=None, snapshots=None, reps=None, current_date=None):
    """Assemble a Data object from dicts."""
    data = Data(reps or {}, {}, deals or {}, history or {}, snapshots or {}, current_date)
    data.snapshot_dates = sorted(data.snapshots)
    return data


def ts(text):
    """'2026-01-05T10:00' -> datetime."""
    return datetime.fromisoformat(text)
