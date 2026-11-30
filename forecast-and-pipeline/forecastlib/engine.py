"""Ties the pieces together with caching, so each snapshot date is computed once.

Every method takes a snapshot date and uses only data dated before it. The pushes are detected over all
snapshots once, but are always read through push_counts(as_of=...), which drops later pushes.
"""
from datetime import timedelta  # noqa: F401  (kept for readers: dates are plain dates)

from .flags import FLAG_NAMES, flags_for_snapshot
from .forecast import deals_due_in_quarter, flag_class, forecast_at
from .loader import cutoff_ts
from .outcomes import won_in_quarter
from .pushes import detect_pushes, push_counts
from .quarters import bucket_for, quarter_of, weeks_to_quarter_end
from .stages import completed_stays, stalled_deals, typical_table
from .track import finished_quarters, fit_weights


class Engine:
    """Caches weights, typical stage times, flags and risk multipliers per snapshot date."""

    def __init__(self, data, cfg):
        self.data, self.cfg = data, cfg
        self.pushes = detect_pushes(data.snapshots, cfg["push"]["min_days"])
        self._weights, self._typicals, self._flags, self._risk, self._stalled = {}, {}, {}, {}, {}

    def weights(self, as_of):
        """Category weights and rep factors learned from quarters finished before `as_of`."""
        key = tuple(finished_quarters(self.data, as_of))
        if key not in self._weights:
            self._weights[key] = fit_weights(self.data, as_of, self.cfg)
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

    def risk(self, as_of):
        """Multipliers per flag, learned from flagged deals in quarters finished before `as_of`.

        multiplier = deals that closed won / deals the category weights expected to close, among flagged
        deal-snapshots. Fewer than `min_flagged` of them: 1.0. Clipped to the configured range.
        """
        key = tuple(finished_quarters(self.data, as_of))
        if key not in self._risk:
            self._risk[key] = self._learn_risk(as_of, key)
        return self._risk[key]

    def _learn_risk(self, as_of, finished):
        """Observed wins over rep-calibrated expected wins, for flagged deal-snapshots in finished quarters.

        The base is the same probability the forecast starts from (team rate x rep factor), so the multiplier
        only corrects what the flags add. Flags are grouped by how many a deal carries (one, two or more)
        because the flags overlap and per-flag multipliers would count the same risk twice.
        """
        cfg_r = self.cfg["risk"]
        weights = self.weights(as_of)
        buckets = self.cfg["forecast"]["horizon_buckets"]
        blank = lambda: {"n": 0, "won": 0, "expected": 0.0}
        classes = {"one_flag": blank(), "two_plus_flags": blank()}
        per_flag = {f: blank() for f in FLAG_NAMES}
        for snap in self.data.snapshot_dates:
            quarter = quarter_of(snap)
            if quarter not in finished:
                continue
            b = bucket_for(weeks_to_quarter_end(snap), buckets)
            due, _ = deals_due_in_quarter(self.data, snap)
            by_id = {d["deal_id"]: d for d in due}
            for deal_id, flags in self.flags(snap).items():
                if not flags:
                    continue
                item = by_id[deal_id]
                base = (weights["team"]["bucket"][(item["category"], b)]["rate"]
                        * weights["reps"].get((item["owner"], item["category"]), {"factor": 1.0})["factor"])
                won = won_in_quarter(self.data.deals[deal_id], quarter)
                for s in [classes[flag_class(len(flags))]] + [per_flag[f] for f in flags]:
                    s["n"] += 1
                    s["won"] += won
                    s["expected"] += min(base, 1.0)
        mult = {}
        for name, s in classes.items():
            if s["n"] >= cfg_r["min_flagged"] and s["expected"] > 0:
                mult[name] = min(max(s["won"] / s["expected"], cfg_r["multiplier_min"]), cfg_r["multiplier_max"])
            else:
                mult[name] = 1.0
            s["multiplier"] = mult[name]
        return {"multipliers": mult, "classes": classes, "per_flag": per_flag}

    def forecast(self, snapshot_date, method):
        """Forecast for the snapshot's quarter under `method`."""
        risk = None
        if method == "rep_cal_risk":
            risk = {"flags": self.flags(snapshot_date), "multipliers": self.risk(snapshot_date)["multipliers"]}
        return forecast_at(self.data, snapshot_date, method, self.weights(snapshot_date), self.cfg, risk)
