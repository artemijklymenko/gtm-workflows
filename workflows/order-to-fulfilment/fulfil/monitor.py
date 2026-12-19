"""Hourly signals: queue age, vendor error rate, exceptions waiting. An alert opens when a signal crosses its limit and clears when it falls back.

None of these reads the vendor, so they work during an outage."""
from datetime import timedelta

from .config import dt, hours, iso


def signals(cfg, store, now):
    m = cfg["monitor"]
    oldest = 0.0
    for l in store.q("SELECT l.status, COALESCE(l.first_due_at, b.cut_at) AS cut_at FROM lines l LEFT JOIN batches b ON b.batch_day=l.batch_day WHERE l.status IN ('batched','attempting','holding') AND COALESCE(l.first_due_at, b.cut_at) IS NOT NULL"):
        oldest = max(oldest, hours(dt(l["cut_at"]), now))
    since = iso(now - timedelta(hours=m["error_rate_window_hours"]))
    calls = store.one("SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN ok=0 THEN 1 ELSE 0 END),0) bad FROM calls WHERE at>?", (since,))
    rate = calls["bad"] / calls["n"] if calls["n"] >= m["error_rate_min_calls"] else 0.0
    waiting = store.one("SELECT COUNT(*) n FROM exceptions WHERE status='open' AND opened_at<=?", (iso(now - timedelta(hours=m["exception_wait_alert_hours"])),))["n"]
    return {"queue_age_hours": (oldest, m["queue_age_alert_hours"]), "vendor_error_rate": (rate, m["error_rate_alert"]), "exceptions_waiting": (float(waiting), float(m["exception_wait_alert_count"]))}


def evaluate(cfg, store, now):
    out = signals(cfg, store, now)
    for name, (value, limit) in out.items():
        open_ = store.one("SELECT * FROM alerts WHERE signal=? AND cleared_at IS NULL", (name,))
        breach = value > limit if name != "exceptions_waiting" else value >= limit
        if breach and not open_:
            store.x("INSERT INTO alerts(signal,started_at,cleared_at,detail) VALUES(?,?,NULL,?)", (name, iso(now), f"{value:.2f} against a limit of {limit:g}"))
        elif not breach and open_:
            store.x("UPDATE alerts SET cleared_at=? WHERE id=?", (iso(now), open_["id"]))
    store.commit()
    return out
