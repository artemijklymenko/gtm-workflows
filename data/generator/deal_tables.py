"""Turn simulated deals into tables: deals, stage history and weekly snapshots."""

from datetime import datetime

from .common import days, monday_dates

DEAL_COLUMNS = [
    "deal_id", "account_id", "owner_ae_id", "segment_id", "source", "sourced_by_sdr_id", "cohort",
    "created_date", "amount_eur", "seats", "tier", "current_stage", "forecast_category", "close_date",
    "close_date_type", "outcome", "loss_reason", "contract_term_months", "payment_terms_days", "discount_pct",
]
HISTORY_COLUMNS = ["deal_id", "change_seq", "from_stage", "to_stage", "changed_at", "amount_eur"]
SNAPSHOT_COLUMNS = ["snapshot_date", "deal_id", "stage", "amount_eur", "expected_close_date", "forecast_category"]

CLOSED_CATEGORY = "Closed"


def assign_ids(deals):
    """Number deals in the order they were created."""
    deals.sort(key=lambda d: (d["created"], d["account_id"]))
    for number, deal in enumerate(deals, start=1):
        deal["deal_id"] = f"D{number:05d}"


def expected_close_at(deal, moment):
    """The expected close date a rep had entered at a given moment."""
    expected = deal["expected_start"]
    for pushed_at, new_date, _kind in deal["pushes"]:
        if pushed_at < moment:
            expected = new_date
    return expected


def state_at(deal, moment):
    """The history row in force at a moment, or None if the deal is not open then."""
    if deal["created"] >= moment:
        return None
    if deal["end_dt"] is not None and deal["end_dt"] < moment:
        return None
    current = None
    for row in deal["history"]:
        if row["changed_at"] < moment:
            current = row
    return current


def deal_rows(ctx, deals):
    asof_moment = ctx.asof_end
    rows = []
    for deal in deals:
        last = deal["history"][-1]
        closed = deal["outcome"] != "open"
        if closed:
            close_date, close_type, category = deal["end_dt"].date(), "actual", CLOSED_CATEGORY
        else:
            close_date = expected_close_at(deal, asof_moment)
            close_type, category = "expected", deal["categories"][last["stage"]]
        rows.append({
            "deal_id": deal["deal_id"], "account_id": deal["account_id"], "owner_ae_id": deal["owner_id"],
            "segment_id": deal["segment_id"], "source": deal["source"], "sourced_by_sdr_id": deal["sdr_id"],
            "cohort": deal["cohort"], "created_date": deal["created"].date(), "amount_eur": last["amount"],
            "seats": deal["config"]["seats"], "tier": deal["config"]["tier"], "current_stage": last["stage"],
            "forecast_category": category, "close_date": close_date, "close_date_type": close_type,
            "outcome": deal["outcome"], "loss_reason": deal.get("loss_reason"),
            "contract_term_months": deal["term"], "payment_terms_days": deal["payment_terms"],
            "discount_pct": deal["discount_pct"],
        })
    return rows


def history_rows(deals):
    rows = []
    for deal in deals:
        previous = None
        for seq, row in enumerate(deal["history"], start=1):
            rows.append({
                "deal_id": deal["deal_id"], "change_seq": seq, "from_stage": previous,
                "to_stage": row["stage"], "changed_at": row["changed_at"], "amount_eur": row["amount"],
            })
            previous = row["stage"]
    return rows


def snapshot_rows(ctx, deals):
    """Every Monday, every deal that was still open at that moment."""
    snap = ctx.cfg["snapshots"]
    first = ctx.window_start
    while first.weekday() != snap["weekday"]:
        first += days(1)
    rows = []
    for monday in monday_dates(first, snap["count"]):
        moment = datetime.combine(monday, datetime.min.time())
        for deal in deals:
            row = state_at(deal, moment)
            if row is None:
                continue
            rows.append({
                "snapshot_date": monday, "deal_id": deal["deal_id"], "stage": row["stage"],
                "amount_eur": row["amount"], "expected_close_date": expected_close_at(deal, moment),
                "forecast_category": deal["categories"][row["stage"]],
            })
    return rows

