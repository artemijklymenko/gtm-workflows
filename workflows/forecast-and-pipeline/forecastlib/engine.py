"""Ties the pieces together with caching, so each snapshot date is computed once.

Every method takes a snapshot date and uses only data dated before it. The pushes are detected over all
snapshots once, but are always read through push_counts(as_of=...), which drops later pushes.
"""
from .flags import flags_for_snapshot
from .forecast import deals_due_in_quarter, forecast_at
from .loader import cutoff_ts
from .pullin import pull_in_rates
from .pushes import detect_pushes, push_counts
from .stages import completed_stays, stalled_deals, typical_table
from .track import finished_quarters, fit_weights


class Engine:
    """Caches weights, typical stage times and flags per snapshot date."""

    def __init__(self, data, cfg):
        self.data, self.cfg = data, cfg
        self.pushes = detect_pushes(data.snapshots, cfg["push"]["min_days"])
        self._weights, self._typicals, self._flags, self._stalled = {}, {}, {}, {}

    def weights(self, as_of):
        """Team weights, owner records and pull-in rates learned from quarters finished before `as_of`."""
        key = tuple(finished_quarters(self.data, as_of))
        if key not in self._weights:
            w = fit_weights(self.data, as_of, self.cfg)
            w["pull_in"] = pull_in_rates(self.data, as_of, self.cfg["forecast"]["pull_in_buckets"])
            self._weights[key] = w
        return self._weights[key]

    def typicals(self, snapshot_date):
        """Typical stage times from stays that ended before the snapshot."""
        if snapshot_date not in self._typicals:
            cut = cutoff_ts(self.data, snapshot_date)
            self._typicals[snapshot_date] = typical_table(
                completed_stays(self.data, cut, self.cfg["stage_order"]))
        return self._typicals[snapshot_date]

    def stalled(self, snapshot_date):
        """Stalled-deal rows for the snapshot (all open deals, worst first)."""
        if snapshot_date not in self._stalled:
            self._stalled[snapshot_date] = stalled_deals(
                self.data, snapshot_date, cutoff_ts(self.data, snapshot_date),
                self.typicals(snapshot_date), self.cfg)
        return self._stalled[snapshot_date]

    def flags(self, snapshot_date):
        """{deal_id: [flag names]} for forecast deals in the snapshot."""
        if snapshot_date not in self._flags:
            due, _ = deals_due_in_quarter(self.data, snapshot_date)
            stalled_ids = {r["deal_id"] for r in self.stalled(snapshot_date) if r["stalled"]}
            self._flags[snapshot_date] = flags_for_snapshot(
                self.data, snapshot_date, due, push_counts(self.pushes, snapshot_date), stalled_ids,
                self.weights(snapshot_date), self.cfg["flags"])
        return self._flags[snapshot_date]

    def forecast(self, snapshot_date, method):
        """Forecast for the snapshot's quarter under `method`."""
        return forecast_at(self.data, snapshot_date, method, self.weights(snapshot_date), self.cfg)
