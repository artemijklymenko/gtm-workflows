"""Everything the metric functions need, built once."""
import datetime as dt

from . import cal, maturity
from .load import STAGE_INDEX, LOST, WON, STAGES


def reached(deal):
    """Highest funnel position the deal ever held. Closed Lost is an exit and does not count."""
    best = -1
    for m in deal.history:
        if m.to_stage != LOST:
            best = max(best, STAGE_INDEX[m.to_stage])
    return best


class Context:
    def __init__(self, cfg, deals, reps, quota_by_rep=None, spend=None, coverage_snapshot=None):
        self.cfg = cfg
        self.as_of = cfg["as_of"]
        self.pack_date = None
        self.all_deals = deals
        pop = cfg["population"]
        self.nb = [d for d in deals if d.cohort == pop["cohort"] and d.source in pop["new_business_sources"]]
        self.expansion = [d for d in deals if d.cohort == pop["cohort"] and d.source == pop["expansion_source"]]
        self.open_all = [d for d in deals if d.outcome == "open"]
        self.reps = reps
        self.maturity_days = maturity.maturity_days(self.nb, cfg)
        self.months = cal.months_between(cfg["window_start"], self.as_of)
        self.mature = maturity.mature_months(cfg["window_start"], self.as_of, self.maturity_days)
        self.by_month = {m: [] for m in self.months}
        for d in self.nb:
            self.by_month.setdefault(cal.month_start(d.created), []).append(d)
        self.spend = spend                      # SpendTable or None
        self.coverage_snapshot = coverage_snapshot  # list of dicts from an earlier snapshot, or None
        self.reach = {d.deal_id: reached(d) for d in deals}

    def cohort(self, months):
        return [d for m in months for d in self.by_month.get(m, [])]

    def in_range(self, deals, start, end, attr="created"):
        return [d for d in deals if getattr(d, attr) is not None and start <= getattr(d, attr) <= end]

    def periods(self):
        """((cur_start, cur_end), (prior_start, prior_end)) for date-anchored metrics."""
        n = self.cfg["periods"]["months"]
        end = self.as_of
        cur_start = cal.add_months(cal.month_start(end), -(n - 1))
        prior_end = cur_start - dt.timedelta(days=1)
        prior_start = cal.add_months(cur_start, -n)
        return (cur_start, end), (prior_start, prior_end)

    def cohort_periods(self):
        """(latest mature months, the same number before them). None when there are too few mature months."""
        n = self.cfg["periods"]["cohort_months"]
        if len(self.mature) < 2 * n:
            return None
        return self.mature[-n:], self.mature[-2 * n:-n]
