"""Refuse to build a pack on stale or incomplete snapshot data."""
import datetime as dt

from .load import InputError


class StaleData(Exception):
    """The inputs are too old or have gaps. The message says what, in plain words."""


def expected_mondays(start, end):
    d = start + dt.timedelta(days=(7 - start.weekday()) % 7)
    out = []
    while d <= end:
        out.append(d)
        d += dt.timedelta(days=7)
    return out


def check(snapshot_counts, history_latest, pack_date, cfg):
    """Return a list of problems. An empty list means fresh.

    snapshot_counts: {date: rows}. history_latest: latest stage-change date, or None.
    """
    problems = []
    if not snapshot_counts:
        return ["The snapshot file has no usable dates."]
    latest = max(snapshot_counts)
    age = (pack_date - latest).days
    limit = cfg["freshness"]["max_snapshot_age_days"]
    if age > limit:
        problems.append("The latest weekly snapshot is %s, %d days before the pack date %s. The limit is %d days."
                        % (latest, age, pack_date, limit))
    wanted = expected_mondays(cfg["window_start"], latest)
    missing = [d for d in wanted if d not in snapshot_counts]
    if missing:
        shown = ", ".join(d.isoformat() for d in missing[:5])
        more = "" if len(missing) <= 5 else " and %d more" % (len(missing) - 5)
        problems.append("%d weekly snapshot(s) missing: %s%s." % (len(missing), shown, more))
    empty = [d for d, n in sorted(snapshot_counts.items()) if n == 0]
    if empty:
        problems.append("Snapshot(s) with no rows: %s." % ", ".join(d.isoformat() for d in empty[:5]))
    if history_latest is None:
        problems.append("The stage history has no usable rows.")
    else:
        lag = (cfg["as_of"] - history_latest).days
        if lag > cfg["freshness"]["max_history_age_days"]:
            problems.append("The latest stage change is %s, %d days before the as-of date %s. The limit is %d days."
                            % (history_latest, lag, cfg["as_of"], cfg["freshness"]["max_history_age_days"]))
    return problems


def require_fresh(snapshot_counts, history_latest, pack_date, cfg):
    problems = check(snapshot_counts, history_latest, pack_date, cfg)
    if problems:
        raise StaleData("The pack was not built. " + " ".join(problems)
                        + " Refresh the data export and run again.")
    return {"latest_snapshot": max(snapshot_counts), "snapshots": len(snapshot_counts)}
