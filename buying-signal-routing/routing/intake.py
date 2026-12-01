"""Stage 1: intake and validation. A bad row goes to the reject file with one reason."""
from datetime import datetime

from .common import parse_ts

REASONS = ["unknown_feed", "missing_type", "unknown_type", "feed_type_mismatch", "bad_timestamp",
           "arrival_before_event", "no_company_identifier", "duplicate_signal_id"]


def check_row(row, cfg, seen_ids):
    """Return (signal dict, None) for a good row, or (None, reason)."""
    feed = (row.get("feed") or "").strip()
    typ = (row.get("signal_type") or "").strip()
    if feed not in cfg["feeds"]:
        return None, "unknown_feed"
    if not typ:
        return None, "missing_type"
    if typ not in cfg["signal_types"]:
        return None, "unknown_type"
    if typ not in cfg["feeds"][feed]:
        return None, "feed_type_mismatch"
    try:
        event_at, arrived_at = parse_ts(row["event_at"]), parse_ts(row["arrived_at"])
    except (ValueError, KeyError, TypeError):
        return None, "bad_timestamp"
    if arrived_at < event_at:
        return None, "arrival_before_event"
    name, domain = (row.get("company_name") or "").strip(), (row.get("domain") or "").strip()
    if not name and not domain:
        return None, "no_company_identifier"
    sid = (row.get("signal_id") or "").strip()
    if sid in seen_ids:
        return None, "duplicate_signal_id"
    return {"signal_id": sid, "feed": feed, "type": typ, "name": name, "domain": domain,
            "event_at": event_at, "arrived_at": arrived_at, "detail": row.get("detail", "")}, None


def validate_all(raw_rows, cfg):
    """Return (good signals in file order, rejects). Each carries its 1-based row number."""
    good, rejects, seen = [], [], set()
    for n, row in enumerate(raw_rows, start=1):
        sig, reason = check_row(row, cfg, seen)
        if sig is None:
            rejects.append({"row_number": n, "reason": reason, **{k: row.get(k, "") for k in
                            ("signal_id", "feed", "signal_type", "company_name", "domain", "event_at", "arrived_at", "detail")}})
        else:
            sig["row"] = n
            seen.add(sig["signal_id"])
            good.append(sig)
    return good, rejects
