"""What actually closed, and when. Everything takes an explicit cutoff so nothing looks ahead."""
from datetime import datetime

from .quarters import quarter_bounds


def quarter_window(quarter):
    """(start, end_exclusive) as datetimes for a (year, q) pair."""
    start, end = quarter_bounds(*quarter)
    return (datetime.combine(start, datetime.min.time()),
            datetime.combine(end, datetime.min.time()).replace(hour=23, minute=59, second=59, microsecond=999999))


def won_in_quarter(deal, quarter):
    """True if the deal closed won inside the quarter."""
    if deal["outcome"] != "won" or deal["closed_ts"] is None:
        return False
    start, end = quarter_window(quarter)
    return start <= deal["closed_ts"] <= end


def closed_won_to_date(deals, quarter, cutoff):
    """Sum of amounts won in the quarter before `cutoff` (a datetime)."""
    start, end = quarter_window(quarter)
    return sum(d["amount"] for d in deals.values()
               if d["outcome"] == "won" and d["closed_ts"] is not None
               and start <= d["closed_ts"] <= end and d["closed_ts"] < cutoff)


def actual_bookings(deals, quarter):
    """Final closed-won amount for a quarter."""
    return sum(d["amount"] for d in deals.values() if won_in_quarter(d, quarter))
